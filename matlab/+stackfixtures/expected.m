function data = expected(fixture)
%expected Pixels that a valid case must have.
%
%   data = stackfixtures.expected(fixture) returns the array that the pixel
%   rule of README.md gives for the size and the class of the case. The
%   dimensions are in stack order (fixture.order). fixture is one case
%   from stackfixtures.list(Folder="valid").
%
%   See also stackfixtures.list

    arguments
        fixture (1,1) struct
    end

    if ~isfield(fixture, 'size')
        error('STACKFIXTURES:InvalidCase', ...
            '"%s" is an invalid file, so it has no expected pixels.', fixture.id)
    end

    values = reshape(1:prod(fixture.size), fixture.size);
    switch fixture.class
        case {'single', 'double'}
            values = values + 0.25;
        case 'uint8'
            values = mod(values, 251);
        case 'int8'
            values = mod(values, 251) - 125;
        case {'int16', 'int32', 'int64'}
            values = values - 420;
        case {'uint16', 'uint32', 'uint64'}
            % The counting values are stored as they are.
        otherwise
            error('STACKFIXTURES:UnknownClass', ...
                'The pixel rule has no entry for the class "%s".', fixture.class)
    end
    data = cast(values, fixture.class);
end
